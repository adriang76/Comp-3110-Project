class Solution {
public:
    int numSquares(int n) {
        vector<int> dp(n+1, 0);
        for(int i = 1; i < dp.size();i++){
            long long int j = 1;
            long long int m = 999999;
            while((j*j) <= i){
                if(i - (j*j) >= 0){
                    long long int c = dp[i - (j*j)] + 1;
                    m = min(c,m);
                }
                j++;
            }
            dp[i] = m;
        }
        return dp[n];
    }
};
